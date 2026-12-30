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
- [x] `210171e9` CAD and structure · all 358 unique test names passed across the original run and focused reruns.
- [x] `769d54f1` Integrated the published structural branch `765e5298`, preserving terrace guards and ground datum · 229/229 selected checks.
- [x] `fa3e8695` REF13 · 14 PDF drawing codes, 28 files, 291 pages with blank sign-off fields and date. 93 pages reissued locally and 198 prior pages checked.
- [x] `769d54f1` REF21, REF41, REF43 · HIP purlin grades, 20 caps, six outdoor units and loads in 29 rooms reconciled.
- [x] `dd87f3a7` REF22 · 35/35 report tests, five missing-field probes and six rows in STR-CALC and X2. Three wind rows exceed the review criterion, six seismic rows are unchecked.
- [x] `ae4bc353` REF36, REF37, REF45 · local route alternative clears kitchen and house. Cover verified at both ends of eight segments. Review shallow cover and pricing before issue.
- [x] `ae4bc353` REF42 · local slab recalculation, ten panels and 9/9 suspended slab rows reconciled. Original Run preserved.
- [x] `ae4bc353` Q23 · all six previously different left-hand plots matched on replay with centred grid labels. Native export acceptance remains open.
- [ ] `e05eb16f` CAD acceptance · MUJI 166/167 and HIP 260/261. Roof, elevations, sections and the original issued system sheets need evidence.
- [ ] Q07 · 60 pairs, 20 missing V2 runs. Q08 · 8 HIP and 7 MUJI sheets need review, including source checks.
- [ ] Q10 · physical touch and GPU. Q23 · both orientations and owner review. Q46 · 22 outstanding.
- [ ] Q40 last · all systems across 13 house types. Keep the 37 stair and 3D cases separate.

Local evidence SHA-256 (REF15/28, REF18, REF04, REF13, REF21/41/43, REF22, REF36, REF37/45, REF42, CAD tests)

- `7f5f675d3131d24a771078bb0f55c4ff7034734901ceaec802fff2ffa766eda6`
- `26d12bb557693f433b5e7f35a10a4e91e48d2ddcdf76cadb4bfc706616e1413e`
- `d1d179362151fcbebcda5eb9c3afda4033acc1fa9d0603fd5257d6bac4d299cb`
- `273888e7bef13d61be40f7ff5517dcaf0b66d9b273ab859004692ec2e3835c63`
- `477f19ae70516850cfbc209e12d67d55dab5d641db27f370c6ced42674c6e8db`
- `17e6fed05c53a71150868bc8ca5fe460b0903bc4c2f7738f73eb4998bcf3bfd4`
- `f5c457aad27fc20b432d91b68fb4199c618823976a49130532177908a2cc54bb`
- `9740726887642bde18de562b181c6a295e39d728c093b1ddab507f8566d1a770`
- `7fef729ccdd040aa1ec9720f27acf71bcabe0c9858cca376ee64bd9c462199a8`
- `80dc1cc9134c8691774d0d38d3bcd04d35523a0e12225b830995bbc9a0a7fcdb`

Main `a6bc3ff5` · [CI passed](https://github.com/Pruek-Sang/scaffold/actions/runs/52714223855). The integration and 3D fix remain on separate worker branches. Engineering and web acceptance are open.
