# BIM124 · 2026-12-30 · Local verification

PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD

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
- [ ] `e05eb16f` CAD acceptance · MUJI 166/167 and HIP 260/261. Roof, elevations, sections and the original issued system sheets need evidence.
- [ ] Q07 · 60 pairs, 20 missing V2 runs. Q08 · 8 HIP and 7 MUJI sheets need review, including source checks.
- [ ] Q10 · physical touch and GPU. Q23 · both orientations and owner review. Q46 · 22 outstanding.
- [ ] Q40 last · all systems across 13 house types. Keep the 37 stair and 3D cases separate.

Local receipt SHA-256 (REF15/28, REF18 and reconciled REF04, respectively)

- `7f5f675d3131d24a771078bb0f55c4ff7034734901ceaec802fff2ffa766eda6`
- `26d12bb557693f433b5e7f35a10a4e91e48d2ddcdf76cadb4bfc706616e1413e`
- `d1d179362151fcbebcda5eb9c3afda4033acc1fa9d0603fd5257d6bac4d299cb`

Main `a6bc3ff5` · [CI passed](https://github.com/Pruek-Sang/scaffold/actions/runs/52714223855). The integration and 3D fix remain on separate worker branches. Engineering and web acceptance are open.
