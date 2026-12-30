# BIM124 · 2026-12-30 · Local verification

PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD

28 scoped Local checks passed out of 46. REF05 withdrawn. 17 open. Frozen runs and original archives remain unchanged.

- [x] Board · 47/53 previously complete · Q01–06, Q09, Q11–22, Q24–39, Q41–45, Q47–53.
- [x] `05d88321` Opening marks and native CAD inventory · 20/20
- [x] `e05eb16f` Plan labels and electrical layout · 65/65
- [x] `e05eb16f` Right-hand MUJI and HIP · DXF/DWG plot parity 18/18 and 16/16 · CAD/IFC checks 7/7 per house
- [x] `63fa19a0` Integration of `e05eb16f` and `1a5d1ada` · targeted backend 217/217 · automatic documents 3/3
- [x] `63fa19a0` DocumentsPage · 157/157 on rerun · one thread worker, 5 s default timeout (previous run had 7 timeouts).
- [x] `e05eb16f` REF01 · A-24 detail and schedules · HIP 39/39 and MUJI 23/23 openings.
- [x] `8c638d71` [3D restore](https://github.com/Pruek-Sang/scaffold/actions/runs/52728699780) · 60/60 viewer tests · Playwright 2/2 (MUJI and HIP left), identical before/after draw and geometry counts, zero image difference.
- [x] `531c005c` Q08 · 4 supplemental DXFs for site and cooling checked against both layouts. Original archives unchanged.
- [x] `e56b8913` Q07 · six left-hand CI fixtures, 87/87 rooms matched between canvas and drawing geometry.
- [x] `e55e9738` REF03 · SN-19 and SN-20 match GT-01. All 45 route quantities reconciled, sink drain counted once. Capacity and price remain under review.
- [x] `e05eb16f` REF04 · 9/9 pile caps, 31 piles matched C4 and the calculation cover, also verified on the local structural merge.
- [x] `a9ba9023` · DXF elevation and floor projection 35/35 with wall heads included in the independent check.
- [x] REF15 · 48 piles across 20 caps matched the A-12 views, IFC and structural schedules.
- [x] REF18 · STACK-OUT-01 appeared once per house. Printed soil totals matched IFC for both houses.
- [x] REF28 · all 8 meter, tank, suction and discharge diameters matched the pump sheets.
- [x] `210171e9` CAD and structure · all 358 unique test names passed across the original run and focused reruns.
- [x] `769d54f1` Integrated the published structural branch `765e5298`, preserving terrace guards and ground datum · 229/229 selected checks.
- [x] `fa3e8695` REF13 · 14 PDF drawing codes, 28 files, 291 pages with blank sign-off fields and date. 93 pages reissued locally and 198 prior pages checked.
- [x] `769d54f1` REF21, REF41, REF43 · HIP purlin grades, 20 caps, six outdoor units and loads in 29 rooms reconciled.
- [x] `dd87f3a7` REF22 · 35/35 report tests, five missing-field probes and six rows in STR-CALC and X2. Three wind rows exceed the review criterion, six seismic rows are unchecked.
- [x] `ae4bc353` REF36, REF37, REF45 · local route alternative clears kitchen and house. Cover verified at both ends of eight segments. Review shallow cover and pricing before issue.
- [x] `ae4bc353` REF42 · local slab recalculation, ten panels and 9/9 suspended slab rows reconciled. Original Run preserved.
- [x] `ae4bc353` Q23 · all six previously different left-hand plots matched on replay with centred grid labels. Native export acceptance remains open.
- [x] 22644622 · integrated Claude ea557a8e and b01879ac, including AGY 593e8d54. A-11 trial 17/17 pages including entrance steps and finish sheets. Selected backend checks 196/196 on 724fd428.
- [x] 0d6d2ee7 · REF07 · 48 pile centres, 20 caps, 13 grids and 13 dimension labels reconciled in two supplemental S-101 DXFs and C4 against IFC and CAD. 47 tests passed.
- [x] 5c27ca85 · REF14 · HIP counter corner overlap 25 by 25 mm to zero on IFC/PDF trial. 14 focused tests. Finished levels and construction clearances pending.
- [x] d1afa2e1 · REF25 · kitchen outlets checked against E4, IFC and BOQ. Blocked points 7 to 0 out of 16. Assumed minimum grouped pitch 200 mm pending engineer confirmation.
- [x] c639827c · REF19 · 10/10 tests, 28/28 HIP terrace parts, GR-04 section at 0–30 mm consistent with IFC. SHA-256 prefix 3dd3e2682b4c4610.
- [x] REF38 · W110 radii 600 and 560 mm checked in CADCraft and reconciled with A2, W03 and IFC. SHA-256 prefix 8042972172ffed7c.
- [x] REF46 · MUJI 8 braces, 16 ends and 17 piles on 11 caps. Anchorage and pile length remain under review. SHA-256 prefix 077a3b23e1e48e43.
- [x] Q07 · 4/4 local swap and restore cases, HIP and MUJI on both sides. Verified 12 plans. No SHA in the simulated briefs. Receipt SHA-256 prefix 28324f050eb4f1ab.
- [x] 724fd428 · DocumentsPage 157/157. A-11 trial used assumed ground 0.00 m and floor +0.50 m.
- [x] ced69e15 · 24/24 guard, IFC and adjudication tests. Pile envelope replay matched 48/48 counts and locations.
- [x] 03097e86 · A3 portrait and landscape title clearance 2/2 with both languages retained.
- [x] D08 · CADCraft readback of all 15 flagged sheets, 111/111 source markers accounted for. ZIPs still require evidence. SHA-256 prefix 7d7b8813577525a9.
- [x] 03097e86 · 42/42 wet room, mechanical and locator tests including all 10 former failures. SHA-256 prefix 34702a07412c40b6.
- [x] 4308c074 · historical HIP fixture isolated from current comparable pricing. Local trial 1/1 with 23 original unpriced breakers verified in exports. No rate changes.

Receipts from multiple snapshots. Historical fixes 03097e86 and 4308c074 are excluded from this branch to preserve Claude’s work on layout and price fixtures. Earlier full hashes are in [122888c5](https://github.com/Pruek-Sang/scaffold/blob/122888c5/src/docs/outputs/BIM124_SHA_CHECKLIST.md).

- [x] fcef2403 · REF09 · C4 and BBS checked for 45 spans. Two HIP spans are 25 mm shorter than the frozen design. Hold cutting lengths. SHA-256 prefix 1e3243a85c10fa94.
- [x] 972f2171 · REF12 · Separate Claude local trial only. 9 pits, 15 pipes and 4 outlets. Survey and discharge approval pending. SHA-256 prefix 100016bec7969997.
- [x] 5912f759 · REF17 · HIP, 23 circuits and 750 segments. E4 and X2 agree for 30 floor and 14 roof beams. SHA-256 prefix e08cb6121f78d13f.
- [x] 122888c5 · REF26 · 7 MUJI and 14 HIP solar panels reserved, no panel charge. A7 agrees with the owner summary. SHA-256 prefix a16bc6905921496e.
- [x] 122888c5 · REF29 · 27 ceiling entries including 9 humid rooms matched E3 and provisional BOQ rates. SHA-256 prefix 1e166e5eaa1ba299.
- [x] 122888c5 · REF32 · 6 supplemental CAD pairs across both houses checked. Original issued archives unchanged. SHA-256 prefix 7afabb3a25eef0d5.
- [x] 5912f759 · REF33 · MUJI, 13 circuits and 241 segments. E4 and X2 agree. Two isolated house runs and 64 tests passed. SHA-256 prefix 11a31eb1740df906.
- [x] b4fe22a2 · 51/51 focused tests on the combined worker. JUnit SHA-256 prefix 855b7dc71bf7afd3.
- [x] Q23 · 68/68 pairs checked including left-hand replay. Receipt SHA-256 prefix 7a6357e52dbf6145.
- [x] Q10 · Chrome on GTX 1050, 12 fixtures and 8 read-only V2 runs, 52 layer captures. Receipt SHA-256 prefix 5b01eab03a955989.
- [x] REF23 diagnostics · 8/8 focused tests. BOQ context for 18 frozen fascia warnings on 13 sheets across two prior ZIPs. All 15 flagged sheets remain on hold. Readback SHA-256 prefix c3c979fbd72f9893.

Open checks

- [ ] REF02, REF06, REF08, REF10, REF11, REF16, REF20, REF23, REF24, REF27, REF30, REF31, REF34, REF35, REF39, REF40, REF44.
- [ ] REF20 · Assumed pile envelopes are labelled. Physical section, length and capacity require confirmation.
- [ ] Q07 · 20 of 60 pairs need matching V2 cases. Q08 · 15 flagged sheets and complete issued archives.
- [ ] Q10 · physical touch and live site. Q23 · owner review and web verification. Q46 · 22 rows.
- [ ] Q40 last · all systems across 13 house types. Keep the 37 stair and 3D cases separate.

Main [298f3f3b](https://github.com/Pruek-Sang/scaffold/actions/runs/52762065930) includes #280. This worker also includes the restore fix. Web acceptance and engineering approval remain open.
